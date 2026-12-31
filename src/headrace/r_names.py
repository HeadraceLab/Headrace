"""
R names - the bounded name lists the R checks ship (design section 11)

The S3 generics of base R and of the tidyverse and vctrs packages (naming: a method <generic>.<class> carries the
name its generic fixes), the data-masking functions and the base call allowlist (implicit globals, design 9b), and the
side-effect calls per scope (design 9c). BASE_CALLS was read from a clone of wch/r-source at BASE_SOURCE by a script
kept outside the repository; every list is bounded and written sorted (tests/test_r_names.py pins both). Imports
nothing from Headrace.
"""

# The S3 generics of R's base, stats, utils, graphics and grDevices packages that projects write methods for
BASE_S3_GENERICS = frozenset("""
$ $<- AIC BIC Math Ops Summary [ [<- [[ [[<- aggregate all.equal anova anyDuplicated anyNA as.Date as.POSIXct
as.POSIXlt as.character as.complex as.data.frame as.double as.environment as.function as.integer as.list as.logical
as.matrix as.numeric as.table as.vector barplot boxplot by c cbind coef coefficients conditionCall conditionMessage
confint contour cut deviance diff dim dim<- dimnames dimnames<- droplevels duplicated family fitted format formula
head hist image is.na is.na<- is.numeric julian kronecker labels length length<- levels levels<- lines logLik mean
median merge model.frame model.matrix months na.exclude na.fail na.omit names names<- nobs plot points predict print
quantile quarters range rbind relevel reorder rep resid residuals rev round row.names row.names<- scale seq simulate
solve sort split str subset summary t tail terms text toString transform trunc unique units units<- unsplit update
vcov weekdays weights with within xtfrm
""".split())

# The S3 generics of the tidyverse, vctrs and their neighbours, by package: a method of one is exempt where the
# package is declared (or, in a loose script, attached)
PACKAGE_S3_GENERICS = {
    "dplyr": frozenset("""anti_join arrange collect compute count distinct do filter full_join group_by group_data
group_split group_vars inner_join left_join mutate pull rename right_join same_src select semi_join slice summarise
summarize tally tbl_vars transmute ungroup""".split()),
    "generics": frozenset("augment glance tidy".split()),
    "ggplot2": frozenset("autolayer autoplot fortify ggplot_add ggplot_build scale_type".split()),
    "htmltools": frozenset("as.tags".split()),
    "knitr": frozenset("knit_print".split()),
    "pillar": frozenset("ctl_new_pillar format_type_sum obj_sum pillar_shaft tbl_sum type_sum".split()),
    "tibble": frozenset("as_tibble".split()),
    "tidyr": frozenset("""complete drop_na expand fill gather nest pivot_longer pivot_wider replace_na separate spread
unite unnest""".split()),
    "vctrs": frozenset("""obj_print_data obj_print_footer obj_print_header obj_str_data vec_arith vec_cast vec_math
vec_proxy vec_proxy_compare vec_proxy_equal vec_proxy_order vec_ptype2 vec_ptype_abbr vec_ptype_full
vec_restore""".split()),
}

# The functions whose arguments may name columns of a data frame bare (design 9b rule 3, matched by the last segment
# of the called name), kept so that a bare column name inside them gives no false implicit-global finding: data-masking
# and tidy-select verbs alike (slice_head's and slice_tail's by is tidy-select). They are the dplyr and tidyr verbs and
# helpers, ggplot2's aesthetics and facets, base R's with, within, subset and transform, tibble constructors and the
# targets and tarchetypes target factories
DATA_MASKING_FUNCTIONS = frozenset("""
across add_count add_tally aes after_scale after_stat all_of any_of arrange between case_match case_when coalesce
complete contains count crossing cumall cumany cummean dense_rank desc distinct drop_na ends_with everything expand
extract facet_grid facet_wrap fill filter filter_out first gather group_by hoist if_all if_any if_else join_by lag
last last_col lead matches min_rank mutate n n_distinct na_if nest nest_by nesting nth num_range one_of pick
pivot_longer pivot_wider pull reframe relocate rename rename_with row_number rowwise select separate
separate_longer_delim separate_wider_delim slice slice_head slice_max slice_min slice_sample slice_tail spread stage
starts_with subset summarise summarize tally tar_combine tar_map tar_plan tar_quarto tar_render tar_target tibble
transform transmute tribble ungroup unite unnest unnest_longer unnest_wider where with within
""".split())

# The calls that write files or change the session (design 9c), per scope: top_level (in code that runs when the file
# runs) and anywhere (in functions too, without set.seed, options and dev.off). writeLines() counts with a con and
# cat() with a file argument
SIDE_EFFECT_CALLS = {
    "top_level": frozenset("""Sys.setenv cat dev.off dir.create file.create file.remove file.rename fwrite ggsave jpeg
options pdf png save save.image saveRDS set.seed setwd sink svg unlink write.csv write.table writeLines write_csv
write_feather write_parquet write_rds write_tsv""".split()),
    "anywhere": frozenset("""Sys.setenv cat dir.create file.create file.remove file.rename fwrite ggsave jpeg pdf png
save save.image saveRDS setwd sink svg unlink write.csv write.table writeLines write_csv write_feather write_parquet
write_rds write_tsv""".split()),
}

# The base call allowlist (design 9b rule 4): a name in call position that one of R's default packages exports is no
# free use. Read from wch/r-source at BASE_SOURCE: the functions of src/library/base/R (and the primitives
# base/R/zzz.R lists) and the exports of the NAMESPACE files of stats, utils, graphics, grDevices and methods
BASE_SOURCE = "wch/r-source 803b366121d1280ce5ce0aa40562c39d7239eaac (2026-11-07)"
BASE_CALLS = frozenset("""
AIC ARMAacf ARMAtoMA Arg Arith AsIs Axis BIC Box.test C CIDFont Compare Complex Compose Conj Cstack_info D DF2formula
DLL.version DLLInfo DLLInfoList DLLRegisteredRoutines Date Dlist Encoding Exec Filter Filters Find Funcall Gamma
Hershey HoltWinters I IQR ISOdate ISOdatetime Im KalmanForecast KalmanLike KalmanRun KalmanSmooth LC_COLLATE La.svd
La_library La_version Logic Map Math Math.Date Math.POSIXt Math.data.frame Math.difftime Math.factor Math2
MethodAddCoerce MethodsList MethodsListSelect Mod NCOL NLSstAsymptotic NLSstClosestX NLSstLfAsymptote NLSstRtAsymptote
NROW NativeRoutineList Negate NextMethod OlsonNames Ops Ops.Date Ops.POSIXt Ops.data.frame Ops.difftime Ops.factor
Ops.numeric_version Ops.ordered PLACEHOLDER POSIXct POSIXlt POSIXt PP.test Pair Partial Position Quote R.Version
R.home RNGkind RNGversion RShowDoc RSiteSearch R_compiled_by R_system_version Re Recall Reduce Rprof Rprofmem Rtangle
RtangleFinish RtangleOptions RtangleRuncode RtangleSetup RtangleWritedoc RweaveChunkPrefix RweaveEvalWithOpt
RweaveLatex RweaveLatexFinish RweaveLatexOptions RweaveLatexSetup RweaveLatexWritedoc RweaveTryStop S3Class S3Part SSD
SSasymp SSasympOff SSasympOrig SSbiexp SSfol SSfpl SSgompertz SSlogis SSmicmen SSweibull SignatureMethod Stangle
StructTS Summary Summary.Date Summary.POSIXct Summary.POSIXlt Summary.data.frame Summary.difftime Summary.factor
Summary.numeric_version Summary.ordered Sweave SweaveGetSourceName SweaveHooks SweaveSyntConv SweaveSyntaxLatex
SweaveSyntaxNoweb Sys.Date Sys.chmod Sys.getenv Sys.getlocale Sys.getpid Sys.glob Sys.info Sys.localeconv Sys.readlink
Sys.setFileTime Sys.setLanguage Sys.setenv Sys.setlocale Sys.sleep Sys.time Sys.timezone Sys.umask Sys.unsetenv
Tailcall TukeyHSD Type1Font URLdecode URLencode UseMethod Vectorize View X11 X11.options X11Font X11Fonts abbreviate
abline abs acf acf2AR acos acosh activeBindingFunction add.scope add1 addNA addNextMethod addTaskCallback addmargins
adist adjustcolor aggregate aggregate.data.frame aggregate.ts agrep agrepl alarm alias alist all all.equal
all.equal.POSIXt all.equal.character all.equal.default all.equal.envRefClass all.equal.environment all.equal.factor
all.equal.formula all.equal.function all.equal.language all.equal.list all.equal.numeric all.equal.raw all.names
all.vars allNames allowInterrupts anova ansari.test any anyDuplicated anyDuplicated.data.frame anyDuplicated.default
anyNA anyNA.POSIXlt anyNA.data.frame anyNA.numeric_version aov aperm aperm.default aperm.table append apply approx
approxfun apropos ar ar.burg ar.mle ar.ols ar.yw aregexec args argsAnywhere arima arima.sim arima0 arima0.diag
arrangeWindows array array2DF arrayInd arrows as as.Date as.Date.POSIXct as.Date.POSIXlt as.Date.character
as.Date.default as.Date.factor as.Date.numeric as.POSIXct as.POSIXct.Date as.POSIXct.POSIXlt as.POSIXct.default
as.POSIXct.numeric as.POSIXlt as.POSIXlt.Date as.POSIXlt.POSIXct as.POSIXlt.character as.POSIXlt.default
as.POSIXlt.factor as.POSIXlt.numeric as.array as.array.default as.call as.character as.character.Date
as.character.POSIXt as.character.condition as.character.default as.character.error as.character.factor
as.character.hexmode as.character.numeric_version as.character.octmode as.character.srcref as.complex as.data.frame
as.data.frame. as.data.frame.AsIs as.data.frame.POSIXlt as.data.frame.array as.data.frame.character
as.data.frame.data.frame as.data.frame.default as.data.frame.list as.data.frame.matrix as.data.frame.model.matrix
as.data.frame.table as.data.frame.ts as.data.frame.vector as.dendrogram as.difftime as.dist as.double
as.double.POSIXlt as.double.difftime as.environment as.expression as.expression.default as.factor as.formula
as.function as.function.default as.graphicsAnnot as.hclust as.hexmode as.integer as.list as.list.Date as.list.POSIXct
as.list.POSIXlt as.list.data.frame as.list.default as.list.difftime as.list.environment as.list.factor
as.list.function as.list.numeric_version as.logical as.logical.factor as.matrix as.matrix.POSIXlt as.matrix.data.frame
as.matrix.default as.matrix.noquote as.null as.null.default as.numeric as.numeric_version as.octmode as.ordered
as.package_version as.pairlist as.person as.personList as.qr as.raster as.raw as.relistable as.roman as.single
as.single.default as.stepfun as.symbol as.table as.table.default as.ts as.vector as.vector.POSIXlt
as.vector.data.frame as.vector.factor asDateBuilt asMethodDefinition asNamespace asOneSidedFormula asS3 asS4 asin
asinh askYesNo aspell aspell_filter_db aspell_package_C_files aspell_package_R_files aspell_package_Rd_files
aspell_package_vignettes aspell_write_personal_dictionary_file asplit assign assignClassDef assignInMyNamespace
assignInNamespace assignMethodsMetaData assocplot atan atan2 atanh attach attachNamespace attr attr.all.equal
attributes autoload autoloader available.packages ave axTicks axis axis.Date axis.POSIXct axisTicks backsolve
balanceMethodsList balancePOSIXlt bandwidth.kernel barplot barplot.default bartlett.test base baseenv basename besselI
besselJ besselK besselY beta bibentry bindingIsActive bindingIsLocked bindtextdomain binom.test binomial biplot bitmap
bitstring bitwAnd bitwNot bitwOr bitwShiftL bitwShiftR bitwXor blues9 bmp body box boxplot boxplot.default
boxplot.matrix boxplot.stats bquote bringToTop browseEnv browseURL browseVignettes browser browserCondition
browserSetDebug browserText bug.report builtins bw.SJ bw.bcv bw.nrd bw.nrd0 bw.ucv bxp by by.data.frame by.default
bzfile c c.Date c.POSIXct c.POSIXlt c.difftime c.factor c.hexmode c.noquote c.numeric_version c.octmode c.warnings
cacheGenericsMetaData cacheMetaData cacheMethod cairoSymbolFont cairo_pdf cairo_ps call callCC callGeneric
callNextMethod canCoerce cancor capabilities capture.output case.names casefold cat cbind cbind.data.frame cbind2 ccf
cdplot ceiling changedFiles char.expand charClass charToRaw character charmatch chartr check.options checkAtAssignment
checkCRAN checkSlotAssignment chisq.test chkDots chol chol.default chol2inv choose choose.dir choose.files
chooseBioCmirror chooseCRANmirror chooseOpsMethod chooseOpsMethod.default chull citEntry citFooter citHeader citation
cite citeNatbib class classLabel classMetaName className classesToAM clearPushBack clip close close.connection
close.screen close.socket close.srcfile close.srcfilealias closeAllConnections clrhash cm cm.colors cmdscale
co.intervals coef coefficients coerce col col2rgb colMeans colSums colnames colorConverter colorRamp colorRampPalette
colors colorspaces colours combn commandArgs comment compareVersion complete.cases completeClassDefinition
completeExtends completeSubclasses complex computeRestarts condition conditionCall conditionCall.condition
conditionMessage conditionMessage.condition confint confint.default confint.lm conflicts conformMethod connection
constrOptim contour contour.default contourLines contr.SAS contr.helmert contr.poly contr.sum contr.treatment
contrasts contrib.url contributors convertColor convolve cooks.distance cophenetic coplot cor cor.test cos cosh cospi
count.fields cov cov.wt cov2cor covratio cpgram create.post crossprod cummax cummin cumprod cumsum cumvar
curlGetHeaders curve cut cut.Date cut.POSIXt cut.default cutree cycle dQuote data data.class data.entry data.frame
data.matrix dataentry date dbeta dbinom dcauchy dchisq de de.ncols de.restore de.setup debug debugcall debugger
debuggingState debugonce declare decompose default default.stringsAsFactors defaultDumpName defaultPrototype
delayedAssign delete.response deltat demo dendrapply densCols density density.default deparse deparse1 deriv deriv3
det detach determinant determinant.matrix dev.capabilities dev.capture dev.control dev.copy dev.copy2eps dev.copy2pdf
dev.cur dev.flush dev.hold dev.interactive dev.list dev.new dev.next dev.off dev.prev dev.print dev.set dev.size
dev2bitmap devAskNewPage deviance deviceIsInteractive dexp df df.kernel df.residual dfbeta dfbetas dffits dgamma dgeom
dget dhyper diag diff diff.Date diff.POSIXt diff.default diff.difftime diffinv difftime digamma dim dim.data.frame
dimnames dimnames.data.frame dir.create dir.exists dirname dist dlnorm dlogis dmultinom dnbinom dnorm do.call
doPrimitiveMethod dotchart download.file download.packages dpois dput drop drop.scope drop.terms drop1 droplevels
droplevels.data.frame droplevels.factor dsignrank dt dummy.coef dummy.coef.lm dump dump.frames dumpMethod dumpMethods
dunif duplicated duplicated.POSIXlt duplicated.data.frame duplicated.default duplicated.numeric_version
duplicated.warnings dweibull dwilcox dyn.unload dynGet eapply ecdf edit eff.aovlist effects eigen el elNamed emacs
embed embedFonts embedGlyphs empty.dump emptyMethodsList emptyenv enc2native enc2utf8 encodeString end endsWith
enquote env.profile envRefClass environment environmentIsLocked environmentName erase.screen error errorCondition
estVar eval eval.parent evalOnLoad evalSource evalq evalqOnLoad example exists existsFunction existsMethod exp
expand.grid expand.model.frame expm1 expression extSoftVersion extendrange extends externalRefMethod extractAIC
factanal factor factor.scope factorial family fft fifo file file.access file.append file.choose file.copy file.create
file.edit file.exists file.info file.link file.mode file.mtime file.path file.remove file.rename file.show file.size
file.symlink fileSnapshot file_test filled.contour filter finalDefaultMethod find find.package findCRANmirror
findClass findFunction findInterval findLineNum findMatches findMethod findMethodSignatures findMethods findPackageEnv
findRestart findUnique fisher.test fitted fitted.values fivenum fix fixInNamespace fixPre1.8 fligner.test floor flush
flush.connection flush.console force forceAndCall formalArgs formals format format.AsIs format.Date format.POSIXct
format.POSIXlt format.data.frame format.default format.difftime format.factor format.hexmode format.info
format.libraryIQR format.numeric_version format.octmode format.packageInfo format.pval format.summaryDefault formatC
formatDL formatOL formatUL formula forwardsolve fourfoldplot frame free1way frequency friedman.test ftable
functionBody gamma gaussian gc gc.time gcinfo gctorture gctorture2 generic generic.skeleton get get0 getAllConnections
getAllSuperClasses getAnywhere getCRANmirrors getCall getCallingDLL getCallingDLLe getClass getClassDef getClasses
getClipboardFormats getConnection getDLLRegisteredRoutines getDLLRegisteredRoutines.DLLInfo
getDLLRegisteredRoutines.character getDataPart getElement getExportedValue getFromNamespace getFunction getGeneric
getGenerics getGraphicsEvent getGraphicsEventEnv getGroup getGroupMembers getHook getIdentification getInitial
getLoadActions getLoadedDLLs getMethod getMethods getMethodsForDispatch getMethodsMetaData getNamespace
getNamespaceExports getNamespaceImports getNamespaceInfo getNamespaceName getNamespaceUsers getNamespaceVersion
getNativeSymbolInfo getOption getPackageName getParseData getParseText getRefClass getRversion getS3method getSlots
getSrcDirectory getSrcFilename getSrcLines getSrcLocation getSrcref getTaskCallbackNames getTxtProgressBar getValidity
getWinProgressBar getWindowTitle getWindowsHandle getWindowsHandles get_all_vars geterrmessage gethash gettext
gettextf getwd gl glm glm.control glm.fit glob2rx globalVariables globalenv glyphAnchor glyphFont glyphFontList
glyphFontVariation glyphHeight glyphHeightBottom glyphInfo glyphJust glyphWidth glyphWidthLeft grSoftVersion graphics
graphics.off gray gray.colors grconvertX grconvertY gregexec gregexpr grep grepRaw grepl grepv grey grey.colors grid
grouping gsub gzcon gzfile hasArg hasLoadAction hasMethod hasMethods hasName hasTsp hashtab hat hatvalues hcl
hcl.colors hcl.pals hclust head head.matrix heat.colors heatmap help help.request help.search help.start hexmode hist
hist.default history hsearch_db hsearch_db_concepts hsearch_db_keywords hsv iconv iconvlist icuGetCollate
icuSetCollate identical identify identity ifelse image image.default implicitGeneric importIntoEnv influence
influence.measures infoRDS inheritedSlotNames inherits initRefFields initialize insertClassMethods insertMethod
insertSource install.packages installed.packages intToBits intToUtf8 integer integrate interaction interaction.plot
interactive intersect inverse.gaussian inverse.rle invisible invokeRestart invokeRestartInteractively is is.R is.array
is.atomic is.call is.character is.complex is.data.frame is.double is.element is.empty.model is.environment
is.expression is.factor is.finite is.finite.POSIXlt is.function is.hashtab is.infinite is.infinite.POSIXlt is.integer
is.language is.leaf is.list is.loaded is.logical is.matrix is.mts is.na is.na.POSIXlt is.na.data.frame
is.na.numeric_version is.name is.nan is.nan.POSIXlt is.null is.numeric is.numeric.Date is.numeric.POSIXt
is.numeric.difftime is.numeric_version is.object is.ordered is.package_version is.pairlist is.primitive is.qr
is.raster is.raw is.recursive is.relistable is.single is.stepfun is.symbol is.table is.ts is.tskernel is.unsorted
is.vector isBaseNamespace isClass isClassDef isClassUnion isFALSE isGeneric isGrammarSymbol isGroup isIncomplete
isNamespace isNamespaceLoaded isOpen isRematched isRestart isS3method isS3stdGeneric isS4 isSealedClass isSealedMethod
isSeekable isSymmetric isSymmetric.matrix isTRUE isVirtualClass isXS3Class isa isatty isdebugged isoreg jitter jpeg
julian julian.Date julian.POSIXt kappa kappa.default kappa.lm kappa.qr kernapply kernel kmeans knots kronecker
kruskal.test ks.test ksmooth l10n_info labels labels.default lag lag.plot language languageEl lapply layout
layout.show lazyLoad lazyLoadDBexec lazyLoadDBfetch lbeta lchoose lcm legend length length.POSIXlt lengths levels
levels.default lfactorial lgamma libcurlVersion library library.dynam library.dynam.unload libraryIQR limitedLabels
line lines lines.default list list.dirs list.files list2DF list2env listFromMethods listof lm lm.fit lm.influence
lm.wfit load loadMethod loadNamespace loadRconsole loadedNamespaces loadhistory loadingNamespaceInfo loadings local
localeToCharset locator lockBinding lockEnvironment loess loess.control loess.smooth log log10 log1p log2 logLik logb
logical loglin lower.tri lowess ls.diag ls.print ls.str lsf.str lsfit mad mahalanobis maintainer make.link make.names
make.packages.html make.rgb make.socket make.unique makeARIMA makeActiveBinding makeClassRepresentation makeExtends
makeGeneric makeMethodsList makePrototypeFromClassDef makeRweaveLatexCodeRunner makeStandardGeneric makepredictcall
manova mantelhaen.test maphash mapply marginSums mat.or.vec match match.arg match.call match.fun matchSignature
matlines matplot matpoints matrix matrixOps mauchly.test max max.col mcnemar.test mean mean.Date mean.POSIXct
mean.POSIXlt mean.default mean.difftime median median.default medpolish mem.maxNSize mem.maxVSize memCompress
memDecompress memory.limit memory.profile memory.size menu merge merge.data.frame merge.default mergeMethods message
messageCondition metaNameUndo method.skeleton methodSignatureMatrix methods methodsPackageMetaName mget min
mirror2html missing missingArg mode model.extract model.frame model.frame.default model.matrix model.matrix.default
model.matrix.lm model.offset model.response model.tables model.weights modifyList monthplot months months.Date
months.POSIXt mood.test mosaicplot msgWindow mtext mtfrm mtfrm.POSIXlt mtfrm.default multipleClasses mvfft n2mfrow
na.action na.contiguous na.exclude na.fail na.omit na.pass nameOfClass nameOfClass.default names names.POSIXlt
namespaceExport namespaceImport namespaceImportClasses namespaceImportFrom namespaceImportMethods napredict naprint
naresid nargs nchar nclass.FD nclass.Sturges nclass.scott ncol new new.env new.packages newBasic
newClassRepresentation newEmptyObject news nextn ngettext nlevels nlm nlminb nls nls.control nobs noquote norm
normalizePath nrow nsl nullfile numToBits numToInts numeric numericDeriv numeric_version numhash nzchar object.size
octmode offset old.packages oldClass on.exit oneway.test open open.connection open.srcfile open.srcfilealias
open.srcfilecopy optim optimHess optimise optimize options order order.dendrogram ordered osVersion outer p.adjust
p.adjust.methods pacf packBits package.skeleton packageDate packageDescription packageEvent packageHasNamespace
packageInfo packageName packageNotFoundError packageSlot packageStartupMessage packageStatus packageVersion
package_version page pairlist pairs pairs.default pairwise.prop.test pairwise.t.test pairwise.table
pairwise.wilcox.test palette palette.colors palette.pals panel.smooth par parent.env parent.frame parse
parseNamespaceFile paste paste0 path.expand path.package pbeta pbinom pbirthday pcauchy pchisq pcre_config pdf
pdf.options pdfFonts person personList persp pexp pf pgamma pgeom phyper pico pictex pie pipe plclust plnorm plogis
plot plot.default plot.design plot.ecdf plot.function plot.new plot.spec.coherency plot.spec.phase plot.stepfun
plot.ts plot.window plot.xy pmatch pmax pmax.int pmin pmin.int pnbinom png pnorm points points.default poisson
poisson.test poly polygon polym polypath polyroot pos.to.env possibleExtends postscript postscriptFonts power
power.anova.test power.free1way.test power.prop.test power.t.test ppoints ppois ppplot ppr prcomp predict predict.glm
predict.lm preplot pretty pretty.default prettyNum princomp print print.AsIs print.DLLInfo print.DLLInfoList
print.DLLRegisteredRoutines print.Date print.Dlist print.NativeRoutineList print.POSIXlt print.by print.condition
print.connection print.data.frame print.default print.difftime print.eigen print.factor print.function print.hexmode
print.libraryIQR print.listof print.noquote print.numeric_version print.octmode print.packageInfo print.proc_time
print.restart print.rle print.simple.list print.srcfile print.srcref print.summary.table print.summary.warnings
print.summaryDefault print.table print.warnings printCoefmat prmatrix proc.time proc_time process.events prod profile
prohibitGeneric proj promax prompt promptClass promptData promptImport promptMethods promptPackage prop.test
prop.trend.test proportions prototype provideDimnames ps.options psigamma psignrank psmirnov pt ptukey punif pushBack
pushBackLength pweibull pwilcox qbeta qbinom qbirthday qcauchy qchisq qexp qf qgamma qgeom qhyper qlnorm qlogis
qnbinom qnorm qpois qqline qqnorm qqplot qr qr.Q qr.R qr.X qr.coef qr.default qr.fitted qr.influence qr.qty qr.qy
qr.resid qr.solve qsignrank qsmirnov qt qtukey quade.test quantile quarters quarters.Date quarters.POSIXt quartz
quartz.options quartz.save quartzFont quartzFonts quasi quasibinomial quasipoisson quit qunif quote qweibull qwilcox
r2dtable rWishart rainbow range range.default rank rapply rasterImage raw rawConnection rawConnectionValue rawShift
rawToBits rawToChar rbeta rbind rbind.data.frame rbind2 rbinom rc.getOption rc.options rc.settings rc.status rcauchy
rchisq rcond read.DIF read.csv read.csv2 read.dcf read.delim read.delim2 read.fortran read.ftable read.fwf read.socket
read.table readBin readChar readCitationFile readClipboard readLines readRDS readRegistry readRenviron readline
reconcilePropertiesAndPrototype recordGraphics recordPlot recover rect rect.hclust reformulate reg.finalizer regexec
regexpr registerImplicitGenerics registerS3method registerS3methods regmatches relevel relist rematchDefinition
remhash remove.packages removeClass removeGeneric removeMethod removeMethods removeSource removeTaskCallback reorder
rep rep.Date rep.POSIXct rep.POSIXlt rep.difftime rep.factor rep.int rep.numeric_version rep_len replace replayPlot
replicate replications representation require requireMethods requireNamespace resetClass resetGeneric reshape resid
residuals residuals.glm residuals.lm restart restartDescription restartFormals retracemem returnValue rev rev.default
rexp rf rfree1way rgamma rgb rgb2hsv rgeom rhyper rle rlnorm rlogis rm rmultinom rnbinom rnorm round round.Date
round.POSIXt row row.names row.names.data.frame row.names.default rowMeans rowSums rownames rowsum rowsum.data.frame
rowsum.default rpois rsignrank rsmirnov rstandard rstudent rt rtags rug runif runmed rweibull rwilcox sQuote sample
sample.int sapply save save.image savePlot saveRDS savehistory scale scale.default scan scatter.smooth screen
screeplot sd se.contrast sealClass search searchpaths seek seek.connection segments select.list selectMethod
selectSuperClasses selfStart seq seq.Date seq.POSIXt seq.default seq.int seq_along seq_len sequence sequence.default
serialize serverSocket sessionInfo set.seed setAs setBreakpoint setClass setClassUnion setDataPart setEPS setGeneric
setGenericImplicit setGraphicsEventEnv setGraphicsEventHandlers setGroupGeneric setHook setInternet2 setIs
setLoadAction setLoadActions setMethod setNames setNamespaceInfo setOldClass setPS setPackageName setPrimitiveMethods
setRefClass setReplaceMethod setRepositories setSessionTimeLimit setStatusBar setTimeLimit setTxtProgressBar
setValidity setWinProgressBar setWindowTitle setdiff setequal sethash setwd shQuote shapiro.test shortPathName show
showClass showConnections showDefault showExtends showMethods sigToEnv sigma sign signalCondition signature signif
simple.list simpleCondition simpleError simpleMessage simpleWarning simplify2array simulate sin single sinh sink
sink.number sinpi slice.index slot slotNames slotsFromS3 smooth smooth.spline smoothEnds smoothScatter socketAccept
socketConnection socketSelect socketTimeout solve solve.default solve.qr sort sort.POSIXlt sort.default sort.int
sort.list sort_by sort_by.data.frame sort_by.default sortedXyData source spec.ar spec.pgram spec.taper special
spectrum spineplot spline splinefun splinefunH split split.Date split.POSIXct split.data.frame split.default
split.screen sprintf sqrt srcfile srcfilealias srcfilecopy srcref stack standardGeneric stars start startsWith
stat.anova stats stderr stdin stdout stem step stepfun stl stop stopifnot storage.mode str str2expression str2lang
strOptions strcapture strftime strheight stripchart strptime strrep strsplit strtoi strtrim structure strwidth strwrap
sub subset subset.data.frame subset.default subset.matrix substitute substituteDirect substituteFunctionArgs substr
substring sum summary summary.Date summary.POSIXct summary.POSIXlt summary.aov summary.connection summary.data.frame
summary.default summary.difftime summary.factor summary.glm summary.lm summary.manova summary.matrix summary.proc_time
summary.srcfile summary.srcref summary.stepfun summary.table summary.warnings summaryDefault summaryRprof
sunflowerplot superClassDepth suppressForeignCheck suppressMessages suppressPackageStartupMessages suppressWarnings
supsmu suspendInterrupts svd svg sweep switch symbols symnum sys.call sys.calls sys.frame sys.frames sys.function
sys.load.image sys.nframe sys.on.exit sys.parent sys.parents sys.save.image sys.source sys.status system.file
system.time t t.data.frame t.default t.test table tabulate tail tail.matrix tan tanh tanpi tapply tar tcrossprod
tempdir tempfile termplot terms terms.formula terrain.colors testInheritedMethods testVirtual text text.default
textConnection textConnectionValue tiff time timestamp title toBibtex toLatex toString toString.default toeplitz
toeplitz2 tolower topenv topo.colors toupper trace traceback tracemem tracingState trans3d transform
transform.data.frame transform.default trigamma trimws trunc trunc.Date trunc.POSIXt truncate truncate.connection try
tryCatch tryInvokeRestart tryNew ts ts.intersect ts.plot ts.union tsSmooth tsdiag tsp txtProgressBar type.convert
typeof typhash unCfillPOSIXlt unRematchDefinition unclass undebug undebugcall union unique unique.POSIXlt
unique.data.frame unique.default unique.numeric_version unique.warnings uniroot units units.difftime unix.time unlink
unlist unloadNamespace unlockBinding unname unserialize unsplit unstack untar untrace untracemem unz unzip update
update.default update.formula update.packages upgrade upper.tri url url.show use utf8ToInt utils validEnc validObject
validSlotNames validUTF8 vapply var var.test variable.names varimax vcov vector vi vignette warnErrList warning
warningCondition warnings weekdays weekdays.Date weekdays.POSIXt weighted.mean weighted.residuals weights which
which.max which.min wilcox.test win.graph win.metafile win.print win.version winDialog winDialogString winMenuAdd
winMenuAddItem winMenuDel winMenuDelItem winMenuItems winMenuNames winProgressBar window windows windows.options
windowsFont windowsFonts with with.default withAutoprint withCallingHandlers withRestarts withVisible within
within.data.frame within.list write write.csv write.csv2 write.dcf write.ftable write.socket write.table writeBin
writeChar writeClipboard writeLines x11 xedit xemacs xfig xinch xor xpdrows.data.frame xspline xtabs xtfrm xtfrm.AsIs
xtfrm.Date xtfrm.POSIXct xtfrm.POSIXlt xtfrm.data.frame xtfrm.default xtfrm.difftime xtfrm.factor
xtfrm.numeric_version xy.coords xyTable xyinch xyz.coords xzfile yinch zapsmall zip zip.unpack zstdfile
""".split())
